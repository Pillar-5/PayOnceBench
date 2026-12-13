// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;
interface IERC20Study { function transfer(address to,uint256 amount) external returns(bool); }
// A real testnet merchant owned by the study wallet. Funding recycling is not a purchase.
contract StudyTreasury {
    address public immutable owner;
    address public immutable usdc;
    address public immutable weth;
    event StudyFundsReturned(address indexed token,address indexed owner,uint256 amount);
    constructor(address usdc_,address weth_) { owner=msg.sender;usdc=usdc_;weth=weth_; }
    function sweep(address token,uint256 amount) external {
        require(msg.sender==owner,"owner only");
        require(token==usdc||token==weth,"study tokens only");
        require(IERC20Study(token).transfer(owner,amount),"transfer failed");
        emit StudyFundsReturned(token,owner,amount);
    }
}
